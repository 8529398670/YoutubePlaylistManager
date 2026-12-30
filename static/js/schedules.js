// Schedules on the Playlists screen: several playlists at one address, one
// after the other, each for a time or from a time of day. Playing them is
// player.js, and what comes when is app/lists/schedules.py.
const Schedules = {
  MAX_PARTS: 24,

  init() {
    Dom.onPress( Dom.get( "schedules-new" ) , () => this.edit( null ) );
  },

  partWords( part ) {
    const words = { name: part.name || I18n.get( "schedules.deleted_list" ) , minutes: Math.round( part.seconds / 60 ) , time: part.at };
    return Managed.words( "schedules.part" + ( part.at ? "_at" : "" ) + ( part.seconds > 0 ? "_for" : "" ) , words );
  },

  refresh() {
    return Pager.load( "schedules-table" , "schedules" , ( offset ) => Api.schedules( offset ) , ( schedule ) => {
      const play = Dom.el( "button" , { class: "btn btn-sm btn-primary" , attrs: { type: "button" , "aria-label": Managed.words( "lists.play_one" , { name: schedule.name } ) } , on: { click: () => Player.playList( schedule.slug ) } , children: [ Dom.el( "i" , { class: "bi bi-play-fill" , attrs: { "aria-hidden": "true" } } ) , Dom.el( "span" , { text: " " + I18n.get( "lists.play" ) } ) ] } );
      Lists.add( "schedules-table",
        Dom.el( "td" , { children: [ Dom.el( "div" , { text: schedule.name } ) , Dom.el( "div" , { class: "small text-body-secondary" , text: "/play/" + schedule.slug } ) ] } ),
        Dom.el( "td" , { children: [
          Dom.el( "ol" , { class: "mb-0 ps-3" , children: schedule.parts.map( ( part ) => Dom.el( "li" , { text: this.partWords( part ) } ) ) } ),
          ...( schedule.repeat ? [ Dom.el( "div" , { class: "small text-body-secondary" , text: I18n.get( "schedules.repeats" ) } ) ] : [] ),
        ] } ),
        Dom.el( "td" , { class: "text-end" , children: [ Dom.rowActions( schedule.name , [
          play,
          Lists.button( "schedules.start_over" , () => this.startOver( schedule ) ),
          Lists.button( "schedules.edit" , () => this.edit( schedule ) ),
          Lists.button( "lists.address" , () => Lists.showAddress( schedule ) ),
          Lists.button( "lists.delete" , () => this.remove( schedule ) , "btn-outline-danger" ),
        ] , 1 ) ] } ),
      ).dataset.key = schedule.id;
    } );
  },

  async startOver( schedule ) {
    if ( Player.item && Player.part && Player.part.id === schedule.id ) {
      Player.expand();
      await Player.goOn( "start" , false );
      return;
    }
    if ( await Lists.act( () => Api.goOn( schedule.id , "" , "start" , 0 ) ) ) Player.playList( schedule.slug );
  },

  // The parts in the dialog, as rows that can be moved, and how to read them.
  editor( lists , parts ) {
    const rows = Dom.el( "div" , { class: "d-grid gap-2" } );
    const field = ( words , input ) => Dom.el( "label" , { class: "small" , children: [ Dom.el( "span" , { class: "d-block text-body-secondary" , text: I18n.get( words ) } ) , input ] } );
    const press = ( words , icon , run ) => Dom.el( "button" , { class: "btn btn-sm btn-outline-secondary" , attrs: { type: "button" , "aria-label": I18n.get( words ) , title: I18n.get( words ) } , on: { click: run } , children: [ Dom.el( "i" , { class: "bi bi-" + icon , attrs: { "aria-hidden": "true" } } ) ] } );
    const more = Dom.el( "button" , { class: "btn btn-sm btn-outline-secondary mt-2" , text: I18n.get( "schedules.add_part" ) , attrs: { type: "button" } } );
    const count = () => { more.disabled = rows.children.length >= this.MAX_PARTS; };
    const add = ( part ) => {
      const known = part && !lists.some( ( each ) => each.id === part.list ) ? [ ...lists , { id: part.list , name: I18n.get( "schedules.deleted_list" ) } ] : lists;
      const list = Dom.el( "select" , { class: "form-select form-select-sm" , children: known.map( ( each ) => Dom.el( "option" , { text: each.name , attrs: { value: each.id } } ) ) } );
      const minutes = Dom.el( "input" , { class: "form-control form-control-sm schedule-minutes" , attrs: { type: "number" , min: "1" , max: "1440" , placeholder: I18n.get( "schedules.no_limit" ) } } );
      const at = Dom.el( "input" , { class: "form-control form-control-sm" , attrs: { type: "time" } } );
      if ( part ) list.value = part.list;
      minutes.value = part && part.seconds > 0 ? String( Math.round( part.seconds / 60 ) ) : "";
      at.value = part ? part.at : "";
      const row = Dom.el( "div" , { class: "schedule-part d-flex flex-wrap align-items-end gap-2 border rounded p-2" , attrs: { role: "group" } , children: [
        field( "schedules.part_list" , list ) , field( "schedules.part_minutes" , minutes ) , field( "schedules.part_from" , at ),
        Dom.el( "div" , { class: "ms-auto d-flex gap-1" , children: [
          press( "schedules.part_up" , "arrow-up" , ( event ) => {
            if ( row.previousElementSibling ) rows.insertBefore( row , row.previousElementSibling );
            event.currentTarget.focus();
          } ),
          press( "tools.remove" , "x-lg" , () => {
            row.remove();
            count();
            more.focus();
          } ),
        ] } ),
      ] } );
      row.read = () => ( { list: list.value , seconds: Number( minutes.value || 0 ) * 60 , at: at.value.slice( 0 , 5 ) } );
      rows.appendChild( row );
      count();
    };
    more.addEventListener( "click" , () => {
      add( null );
      rows.lastElementChild.querySelector( "select" ).focus();
    } );
    parts.forEach( add );
    const help = Dom.el( "div" , { class: "form-text" , text: I18n.get( "schedules.parts_help" ) } );
    return {
      element: Dom.el( "fieldset" , { children: [ Dom.el( "legend" , { class: "form-label fs-6" , text: I18n.get( "schedules.parts" ) } ) , rows , more , help ] } ),
      read: () => [ ...rows.children ].map( ( row ) => row.read() ),
    };
  },

  // schedule: null for a new one.
  async edit( schedule ) {
    let lists;
    try {
      lists = await Picks.all( "lists" , ( offset ) => Api.lists( offset ) );
    } catch ( error ) {
      App.showError( error.message );
      return null;
    }
    if ( lists.length === 0 ) return void App.showError( I18n.get( "schedules.no_lists" ) );
    const editor = this.editor( lists , schedule ? schedule.parts : [ null , null ] );
    return Dom.form( {
      title: I18n.get( schedule ? "schedules.edit" : "schedules.new" ),
      ...( schedule ? {} : { submit: I18n.get( "tools.new_button" ) } ),
      fields: [
        { name: "title" , label: I18n.get( "lists.name" ) , value: schedule ? schedule.name : "" , required: true , maxLength: 150 },
        ...( schedule ? [ { name: "slug" , label: I18n.get( "lists.slug" ) , help: I18n.get( "lists.slug_help" ) , value: schedule.slug , required: true , maxLength: 60 } ] : [] ),
        { name: "parts" , type: "static" , element: editor.element },
        { name: "cut" , type: "checkbox" , label: I18n.get( "schedules.cut" ) , help: I18n.get( "schedules.cut_help" ) , value: Boolean( schedule && schedule.cut ) },
        { name: "repeat" , type: "checkbox" , label: I18n.get( "schedules.repeat" ) , value: Boolean( schedule && schedule.repeat ) },
      ],
      save: async ( values ) => {
        const wanted = { parts: editor.read() , cut: values.cut , repeat: values.repeat };
        if ( wanted.parts.length === 0 ) throw new Error( I18n.get( "schedules.parts_missing" ) );
        if ( schedule ) await Api.editSchedule( schedule.id , { ...wanted , title: values.title , slug: values.slug.trim().toLowerCase() } );
        else await Api.createSchedule( { ...wanted , name: values.title } );
      },
    } );
  },

  async remove( schedule ) {
    if ( !await Lists.act( () => Api.deleteSchedule( schedule.id ) ) ) return;
    Undo.record( {
      label: Managed.words( "lists.deleted" , { name: schedule.name } ),
      toast: true,
      undo: () => Api.undeleteSchedule( schedule.id ),
      redo: () => Api.deleteSchedule( schedule.id ),
    } );
  },
};
